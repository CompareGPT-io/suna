'use client';

import React, { useEffect, Suspense } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';
import { useAuth } from '@/components/AuthProvider';
import { backendApi } from '@/lib/api-client';
import { Loader2 } from 'lucide-react';
import { createClient } from '@/lib/supabase/client';
import { clearUserLocalStorage } from '@/lib/utils/clear-local-storage';

const SSOPageContent = () => {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { supabase } = useAuth();
  const [error, setError] = React.useState<string | null>(null);
  const [isLoading, setIsLoading] = React.useState(true);

  useEffect(() => {
    const handleSSO = async () => {
      // 从URL中获取ticket参数
      const ticket = searchParams.get('ticket');
      
      if (!ticket) {
        setError('缺少必要的登录凭证');
        setIsLoading(false);
        return;
      }

      try {
        // 退出之前的登录状态
        const supabase = createClient();
        await supabase.auth.signOut();
        //Clear local storage after sign out
        clearUserLocalStorage();

        // 调用后端API验证ticket
        const response = await backendApi.post('/sso/verify-token', {
          ticket: ticket
        });

        // 从后端响应中获取用户信息
        const { userId, email, phone } = response.data.user;

        // 验证必要参数
        if (!userId) {
          throw new Error('缺少必要的用户ID');
        }
        
        // email和phone不能同时为空
        if (!email && !phone) {
          throw new Error('用户信息不完整');
        }

        const access_token = response.data.access_token;
        const refresh_token = response.data.refresh_token;

        // 使用access token登录Supabase
        const { data, error: authError } = await supabase.auth.setSession({
          access_token,
          refresh_token,
        });

        if (authError) {
          throw authError;
        }

        // AuthProvider会自动检测到登录状态变化，不需要手动刷新会话
        // 直接重定向到dashboard
        router.push('/dashboard');
      } catch (err: any) {
        console.error('SSO验证失败:', err);
        setError(err.response?.data?.detail || '登录凭证无效或已过期，请重试');
        setIsLoading(false);
      }
    };

    handleSSO();
  }, [searchParams, router, supabase]);

  if (isLoading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen bg-gradient-to-b from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
        <div className="text-center">
          <Loader2 className="mx-auto h-12 w-12 animate-spin text-blue-500" />
          <h2 className="mt-4 text-2xl font-semibold text-gray-900 dark:text-white">正在安全登录，请稍候...</h2>
          <p className="mt-2 text-gray-600 dark:text-gray-400">正在连接到Suna系统</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen bg-gradient-to-b from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800">
        <div className="max-w-md w-full p-6 bg-white dark:bg-gray-800 rounded-lg shadow-md">
          <h2 className="text-2xl font-semibold text-gray-900 dark:text-white text-center mb-4">登录失败</h2>
          <p className="text-gray-600 dark:text-gray-300 text-center mb-6">{error}</p>
          <div className="flex flex-col gap-4">
            <a 
              href={process.env.NEXT_COMPAREGPT_CHAT_URL || 'https://localhost:9101/chat'} 
              className="inline-flex justify-center items-center px-4 py-2 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 w-full"
            >
              返回CompareGPT
            </a>
            <button
              onClick={() => router.push('/')}
              className="inline-flex justify-center items-center px-4 py-2 border border-gray-300 rounded-md shadow-sm text-sm font-medium text-gray-700 bg-white hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 dark:bg-gray-700 dark:text-gray-200 dark:border-gray-600 dark:hover:bg-gray-600 w-full"
            >
              返回Suna首页
            </button>
          </div>
        </div>
      </div>
    );
  }

  return null;
};

const SSOPage = () => {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <SSOPageContent />
    </Suspense>
  );
};

export default SSOPage;
